# Journal d'apprentissage — Métro du moment

Ce fichier grandit à chaque étape, comme pour Vinyl of the day : ce que j'ai compris, les mots nouveaux, les pièges.

---

## Étape 0 — Initialisation et test de l'URL tournante (2026-12-19)

### Ce que j'ai appris

**TRMNL ne redessine pas un écran dont les données n'ont pas changé.** La doc des plugins privés le dit dans sa section de dépannage : « *our backend skips generating screens if the merge variables are the same between requests* ». Avec un `lines.json` fixe et un tirage dans le gabarit (`"now" | modulo: 16`), le gabarit ne serait presque jamais recalculé : la même ligne resterait affichée jusqu'à la régénération mensuelle. Le cahier des charges reposait sur une hypothèse que la doc contredit.

**Déplacer le tirage dans l'URL de polling.** L'URL est un gabarit Liquid, calculé par TRMNL à chaque interrogation (c'était déjà le cas du `url_encode` du Vinyl). On publie un fichier par ligne (`lines/0.json` … `lines/15.json`) et l'URL choisit lequel lire :

```text
…/lines/{{ "now" | date: "%s" | divided_by: 3600 | modulo: 16 }}.json
```

| Morceau | Valeur au 19/12/2026 à 12 h 40 | Rôle |
| --- | --- | --- |
| `"now" \| date: "%s"` | 1797680400 | Secondes écoulées depuis le 1er janvier 1970 (temps Unix) |
| `divided_by: 3600` | 499355 | Division entière : le numéro de l'heure |
| `modulo: 16` | 11 | Reste de la division par 16 : un numéro de 0 à 15 |

D'une heure à la suivante, le numéro avance de 1 : les 16 lignes défilent dans l'ordre, sans répétition, et les données changent à chaque heure, ce qui force TRMNL à redessiner l'écran. Le `random_number` de TRMNL aurait donné un vrai hasard, mais avec une chance sur 16 de retomber sur la même ligne.

**Tester en production d'abord.** C'est la leçon principale du Vinyl : l'hypothèse la plus risquée se vérifie là où le code tournera. `trmnlp` calcule bien l'URL attendue en local, mais seul le vrai TRMNL prouve que son serveur fait de même. D'où une sonde : 16 fichiers minuscules et un gabarit qui affiche le numéro reçu, avec une rotation au quart d'heure (`divided_by: 900`) pour voir le résultat vite.

**Résultat du test en production : l'hypothèse tient.** Deux relevés sur le vrai TRMNL, après un « Force refresh » :

| Données lues (temps Unix) | Heure de Paris | Numéro attendu | Fichier reçu |
| --- | --- | --- | --- |
| 1797680319 | 12 h 38 min 39 s | 14 | `lines/14.json` |
| 1797680863 | 12 h 47 min 43 s | 15 (le quart d'heure a changé à 12 h 45) | `lines/15.json` |

Le premier relevé prouve que le serveur de TRMNL calcule bien l'URL avec `"now"`. Le second prouve qu'il la **recalcule à chaque interrogation**, et pas une seule fois à l'enregistrement du plugin. Un seul relevé n'aurait pas permis de distinguer les deux cas : c'est la même logique que la sonde de 20 minutes du Vinyl. La rotation est ensuite passée à l'heure (`divided_by: 3600`, `refresh_interval: 60`).

**GitHub Pages publie un dossier du dépôt tel quel.** On choisit la branche `main` et le dossier `docs/`. Le fichier vide `docs/.nojekyll` désactive Jekyll, le générateur de site que Pages appliquerait sinon (il ignore par exemple les fichiers dont le nom commence par `_`). Sur un compte GitHub gratuit, Pages exige un dépôt public : ici, il ne contient que de l'open data.

### Glossaire

| Terme | Définition |
| --- | --- |
| **Merge variables** | Le JSON reçu par TRMNL, injecté dans le gabarit. S'il est identique à la fois précédente, TRMNL ne régénère pas l'écran. |
| **Temps Unix** | Nombre de secondes écoulées depuis le 1er janvier 1970 à minuit UTC. `date: "%s"` le renvoie. |
| **Modulo** | Reste de la division entière : `27 modulo 16 = 11`. Ramène n'importe quel entier dans l'intervalle 0 à 15. |
| **GitHub Pages** | Hébergement gratuit de fichiers statiques par GitHub, à l'adresse `<compte>.github.io/<dépôt>/`. |
| **Jekyll** | Générateur de site statique que Pages applique par défaut ; `.nojekyll` le désactive. |
| **Sonde** | Version minimale d'un système, construite seulement pour valider une hypothèse. |

### Pièges rencontrés

1. **Les deux-points dans une valeur YAML.** `polling_url: …date: "%s"…` est refusé : YAML lit `date:` comme une nouvelle clé. Il faut mettre toute la valeur entre apostrophes.
2. **`trmnlp init` crée aussi un `.github/`, un `bin/` et des `tests/`.** Supprimés : GitHub ne lit les workflows qu'à la racine du dépôt, et les tests de rendu viendront plus tard s'ils sont utiles.
3. **`localhost` peut désigner l'adresse IPv6 `::1`**, alors que `python3 -m http.server` écoute en IPv4. En local, on écrit `127.0.0.1`.
4. **`trmnlp push` réécrit `settings.yml`** : il y ajoute l'`id` du plugin (575713), réordonne les clés et **efface les commentaires**. Les explications vont donc dans le README ou ici, jamais dans `settings.yml`.
5. **`trmnlp push` demande une confirmation** (« y/n ») avant d'écraser un plugin existant. Lancé sans terminal interactif, il plante ; `echo y | trmnlp push` répond pour lui.
6. **GitHub Pages sert les fichiers avec `cache-control: max-age=600`.** Sans conséquence ici, puisque l'URL change à chaque heure, mais un fichier republié peut mettre jusqu'à 10 minutes à apparaître.

---

## Étape 1 — Données brutes et licences (2026-12-19)

### Ce que j'ai appris

**Quatre sources, un manifeste.** `scripts/fetch_data.py` télécharge tout dans `data/raw/` (non versionné, régénérable) et note, dans `data/raw/manifest.json`, l'adresse, la licence, la date et la taille de chaque fichier. Les scripts suivants ne liront que `data/raw/` : ils fonctionnent sans réseau.

| Fichier | Source | Contenu utile | Taille |
| --- | --- | --- | --- |
| `traces.geojson` | IDFM, tracés du réseau ferré | 394 tronçons sur les 16 lignes | 0,5 Mo |
| `gares.geojson` | IDFM, gares et stations par ligne | 405 couples station × ligne, identifiant de zone de correspondance, date de mise en service | 0,4 Mo |
| `IDFM-gtfs.zip` | IDFM, horaires théoriques GTFS | les 16 lignes de métro (`route_type` = 1), lues en flux à l'étape 2 | 180 Mo (1,3 Go décompressé pour `stop_times.txt`) |
| `eau_surfaces.geojson` + `seine_axe.geojson` | IGN BD TOPO, service WFS | 28 surfaces d'écoulement naturel et l'axe nommé « la Seine », sur l'emprise des stations | 1,5 Mo |

**Filtrer à la source.** L'API Opendatasoft d'IDFM accepte un paramètre `where` (`mode='METRO'`) sur ses exports : on télécharge 0,5 Mo au lieu de tout le réseau ferré. Même principe côté IGN avec un filtre `CQL_FILTER` (`nature='Ecoulement naturel' AND BBOX(...)`).

**Les comptes de stations sont justes, sans rien saisir.** 21 stations sur la 14 (de Saint-Denis Pleyel à Aéroport d'Orly), 19 sur la 11 (jusqu'à Rosny–Bois-Perrier), 29 sur la 4 (Bagneux), 31 sur la 12 (Mairie d'Aubervilliers). La ligne 18, ouverte le 1er décembre 2026, figure dans les données : elle est écartée par la liste `LINES` de `scripts/common.py`, qui fixe aussi l'ordre de la rotation.

**Joindre par identifiant, jamais par nom.** Le GTFS contient une quinzaine d'arrêts appelés « Place des Fêtes », bus compris, dont un près de Mantes. La bonne clé : la station parente d'un arrêt du GTFS (`parent_station` = `IDFM:71885`) est la zone de correspondance du jeu « gares » (`id_ref_zdc` = 71885).

| GTFS | Jeu « gares » |
| --- | --- |
| `route_short_name` = `3B`, `7B` | `indice_lig` = `3bis`, `7bis` |
| `parent_station` = `IDFM:71885` | `id_ref_zdc` = 71885 |

**Ne pas retélécharger 180 Mo pour rien.** Une requête `HEAD` ne renvoie que les en-têtes. Si `Last-Modified` n'a pas changé depuis le manifeste, le GTFS local est conservé : la deuxième exécution prend 2 secondes.

**Ce que disent les licences.**

| Données | Licence | Ce qu'elle impose ici |
| --- | --- | --- |
| Tracés, gares (IDFM) | Licence Ouverte 2.0 | Citer la source et la date de mise à jour |
| Seine (IGN BD TOPO) | Licence Ouverte 2.0 | Idem |
| GTFS (IDFM, exploitant RATP) | Licence Mobilités (2021) | Voir ci-dessous |

La Licence Mobilités distingue deux choses :

- une **base de données dérivée** : notre `lines.json`, puisqu'il extrait l'ordre des stations du GTFS. Si on la publie, il faut y inclure l'adresse de la licence (art. 5.3), la placer sous la même licence (art. 5.5, partage à l'identique) et donner accès à la base ou à la méthode qui l'a produite (art. 5.8) ; nos scripts publics y suffisent ;
- une **création produite** : l'image affichée par l'écran. L'utiliser publiquement impose une mention (art. 5.4), du type « Contient des informations de [nom de la base, avec lien], mises à disposition aux conditions de la « Licence Mobilités » [lien] ».

Elle demande aussi une réutilisation à jour (art. 5.7) : la régénération mensuelle y répond. L'article 5.6 d limite le partage à l'identique aux données « de même nature, de même granularité » : quelques listes de stations n'en sont probablement pas, mais publier la licence ne coûte rien.

Mention retenue pour le bandeau de l'écran : « Données IDFM (Licence Ouverte, Licence Mobilités) · IGN BD TOPO ». Les mentions complètes, avec les liens, iront dans `lines.json` et dans le README.

### Glossaire

| Terme | Définition |
| --- | --- |
| **GeoJSON** | Format JSON de données géographiques : des objets (*features*) avec une géométrie (point, ligne, polygone) et des propriétés. |
| **GTFS** | *General Transit Feed Specification* : format standard des horaires de transport, un zip de fichiers CSV (`routes`, `trips`, `stop_times`, `stops`…). |
| **`route_type`** | Mode de transport d'une ligne GTFS : 1 = métro, 3 = bus… |
| **`parent_station`** | Dans `stops.txt`, la station qui regroupe plusieurs quais ou points d'arrêt. |
| **Zone de correspondance (ZdC)** | Dans le référentiel IDFM, l'ensemble des arrêts d'un même lieu, toutes lignes confondues. |
| **WFS** | *Web Feature Service* : service standard qui renvoie des objets géographiques à la demande, ici celui de la Géoplateforme de l'IGN. |
| **CQL** | Langage de filtre des services WFS GeoServer : `nature='…' AND BBOX(geometrie, …)`. |
| **Requête `HEAD`** | Comme un `GET`, mais le serveur ne renvoie que les en-têtes (taille, date de modification). |
| **Environnement virtuel (`venv`)** | Dossier `.venv/` qui contient un Python et ses paquets propres au projet, sans toucher au Python du système. |
| **Base de données dérivée / création produite** | Les deux régimes de la Licence Mobilités : une extraction réorganisée des données d'un côté, une œuvre (image, texte) produite avec elles de l'autre. |

### Pièges rencontrés

1. **`CERTIFICATE_VERIFY_FAILED`** : le Python installé depuis python.org sur macOS n'utilise pas les certificats du système. Plutôt que d'exécuter `Install Certificates.command`, qui modifie l'installation, le projet passe à `urllib` les certificats du paquet `certifi`. La solution est identique sur le Mac et en CI.
2. **L'ordre des axes dans un filtre CQL.** `BBOX(geometrie, 48.70, 2.20, …, 'EPSG:4326')` renvoie 0 objet : dans ce filtre, c'est longitude puis latitude.
3. **Le GTFS disparaît pendant sa republication.** Vers 12 h 50, l'adresse a renvoyé 404 pendant quelques minutes, puis un nouveau fichier est apparu (`Last-Modified` 11:53:50 GMT). Le script réessaie 4 fois à une minute d'intervalle, puis garde la copie locale s'il en a une. La régénération mensuelle en CI devra éviter ce créneau.
4. **Dans BD TOPO, les surfaces d'eau ne portent pas le nom de leur cours d'eau** (`liens_vers_cours_d_eau` est vide). On télécharge donc aussi l'axe « la Seine » : à l'étape 3, on ne gardera que les surfaces qui le touchent, pour écarter la Marne et les canaux.
5. **L'adresse du texte de la Licence Mobilités sur doc.transport.data.gouv.fr renvoie 404.** On pointe vers la page des licences du portail IDFM, vérifiée.
