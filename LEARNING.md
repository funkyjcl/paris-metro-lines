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

---

## Étape 2 — `lines.json` et un fichier par ligne (2026-12-19)

### Ce que j'ai appris

**Lire 1,3 Go en 10 secondes.** `stop_times.txt` est lu directement dans le zip, ligne à ligne. Comme `trip_id` est la première colonne, on teste ce seul préfixe contre l'ensemble des 55 415 trajets de métro, et on ne décode le reste de la ligne que si c'est un trajet du métro. Aucun fichier temporaire, aucune bibliothèque.

**D'un horaire à une topologie, en quatre temps.**

1. **Variantes.** Chaque trajet donne une suite de stations. On compte les suites distinctes par ligne et par sens : 5 variantes pour la ligne 1 dans un sens (services partiels compris), 1 seule pour la 7bis.
2. **Variantes maximales.** On ne garde que les suites qui ne sont contenues dans aucune autre (test de sous-suite, pas seulement de bloc contigu : un trajet qui saute une station fermée est contenu dans le parcours complet), et qui pèsent au moins 10 % des trajets du sens. Ce seuil écarte 39 trajets de la ligne 10 qui partent de Porte d'Auteuil (3,6 %).
3. **Fusion des deux sens.** Le sens retour est retourné pour être lu dans le même ordre géographique, puis aligné avec l'aller par la **plus longue sous-suite commune**. Les stations communes forment le tronc ; entre deux stations communes, ce qui n'existe que dans un sens est une boucle à sens unique. C'est ainsi qu'apparaissent, sans qu'on les ait décrites, la boucle d'Auteuil (ligne 10) et celle de Danube (7bis).
4. **Fourche.** Deux parcours qui commencent par les mêmes stations forment une fourche : tronc jusqu'à la dernière station commune, puis deux branches (lignes 7 et 13). On affiche le tronc en premier.

| Ligne | Ce que l'algorithme a trouvé |
| --- | --- |
| 7 | Tronc La Courneuve → Maison Blanche (29 stations), branches Mairie d'Ivry (5, depuis Porte d'Italie) et Villejuif (4, depuis Le Kremlin-Bicêtre) |
| 7bis | Louis Blanc → Botzaris, puis Place des Fêtes (sens Pré-Saint-Gervais) ou Danube (sens Louis Blanc), puis Pré-Saint-Gervais |
| 10 | Boulogne → Boulogne–Jean Jaurès, puis Porte d'Auteuil, Michel-Ange–Auteuil, Église d'Auteuil (sens Boulogne) ou Michel-Ange–Molitor, Chardon-Lagache, Mirabeau (sens Austerlitz), puis Javel → Austerlitz |
| 13 | Tronc Châtillon → La Fourche (18 stations), branches Les Courtilles (6) et Saint-Denis–Université (8) |

**Le modèle : une liste de sections.** Une section est soit `common` (une suite de stations), soit `fork` ou `loop` (deux branches, chacune avec sa direction `towards`). Les champs `trunk` et `branches` du cahier des charges sont gardés pour les lignes à fourche. Chaque station porte son nom, un nom court, un indicateur de terminus et la liste de ses correspondances parmi les 16 lignes.

**Contrôler par une seconde source.** Pour chaque ligne, l'ensemble des stations calculé depuis le GTFS est comparé au jeu « gares » : identiques pour les 16 lignes. Les terminus aussi sont comparés, et ce contrôle a trouvé deux erreurs… dans le jeu « gares » : il marque encore Mairie de Montrouge (ligne 4, terminus jusqu'en 2022) et Olympiades (ligne 14, terminus jusqu'en 2024), et ignore Saint-Denis Pleyel. Le GTFS, mis à jour chaque jour, sert à l'exploitation : c'est lui qui fait foi. Les écarts restent affichés à chaque génération.

**Noms : normaliser sans corriger.** Les noms viennent du jeu « gares », transformés mécaniquement : espace invisible supprimée, apostrophe typographique, tiret espacé remplacé par un tiret demi-cadratin. Quand une même station s'écrit de deux façons selon la ligne (« Montparnasse-Bienvenüe » sur trois lignes, « Montparnasse Bienvenüe » sur la 12), l'écriture majoritaire l'emporte. On ne corrige pas les choix d'IDFM (« Charles De Gaulle-Étoile », « Michel Ange-Molitor ») : la source reste la référence.

**Noms courts : des règles, puis un fichier d'exceptions.** Pour 18 caractères au plus : abréviations usuelles (St-, Pte de) ; pour « A–B », on garde B si A est une commune qui a plusieurs stations (Villejuif–Louis Aragon → Louis Aragon), sinon A (Palais Royal–Musée du Louvre → Palais Royal). Les 34 noms restants sont dans `scripts/short_names.toml`. Si IDFM ajoute une station au nom trop long, le script s'arrête et la liste.

**Orientation d'affichage.** Une ligne à fourche commence par son tronc. Les autres commencent à l'ouest si elles sont plutôt est-ouest, au nord sinon. La règle respecte l'usage RATP sauf pour la 3bis (Porte des Lilas → Gambetta) et la 12 (Mairie d'Aubervilliers → Mairie d'Issy).

### Glossaire

| Terme | Définition |
| --- | --- |
| **Trajet (trip)** | Un passage d'un train, avec ses horaires à chaque station. Le GTFS en compte 55 415 pour le métro sur sa période de validité. |
| **Variante de parcours** | Suite de stations commune à plusieurs trajets. |
| **Sous-suite** | Suite obtenue en retirant des éléments d'une autre, sans changer l'ordre : (A, C) est une sous-suite de (A, B, C). |
| **Plus longue sous-suite commune (LCS)** | La plus longue suite qui soit sous-suite de deux suites à la fois. Calculée par programmation dynamique. |
| **Programmation dynamique** | Résoudre un problème en remplissant un tableau de sous-problèmes, du plus petit au plus grand. |
| **Topologie** | La forme d'une ligne, indépendamment des distances : linéaire, en fourche, avec boucle. |
| **TOML** | Format de fichier de configuration lisible, lu par le module standard `tomllib` de Python 3.11 : pas de dépendance, contrairement au YAML. |

### Pièges rencontrés

1. **Les noms contiennent des caractères invisibles.** « Aéroport d’Orly » finit par une espace sans chasse (U+200B), « Maison Blanche » aussi sur la ligne 14 : deux noms identiques à l'écran ne sont pas égaux en Python.
2. **Un champ booléen qui n'en est pas un.** `termetro` ne vaut pas « 1 » pour un terminus mais « METRO 7 » : le premier contrôle a déclaré faux les 16 jeux de terminus.
3. **Signaler toutes les erreurs d'un coup.** La première version du contrôle des noms courts s'arrêtait au premier nom long de chaque ligne : 11 signalés sur 35. On vérifie désormais toutes les stations avant de construire.
4. **L'année d'ouverture tirée des données est celle de la plus ancienne station**, pas celle de la ligne : 1921 pour la 3bis (créée en 1971), 1911 pour la 13 (créée en 1976). Le champ s'appelle donc `oldest_station_year`.

---

## Étape 3 — Les plans (2026-12-19)

### Ce que j'ai appris

**Une chaîne en quatre étapes.**

1. **Projection.** Les coordonnées GPS (degrés) sont converties en Lambert-93 (mètres) par `pyproj`. Sur 25 km, une projection équirectangulaire corrigée de cos(latitude) donnerait le même dessin à moins d'un pixel près, mais Lambert-93 est la projection officielle française et ne coûte qu'une ligne.
2. **Mise à l'échelle commune.** L'emprise est calculée une fois, sur les 16 tracés et toutes leurs stations : 18,5 × 24,2 km, soit 51,7 px/km dans un cadre de 1230 × 1300 px. Le réseau est plus haut que large (la 14 descend jusqu'à Orly) : il occupe toute la hauteur et laisse de la place à gauche et à droite pour les étiquettes. Paris est au même endroit sur les 16 plans.
3. **Dessin en SVG**, du fond vers l'avant : la Seine, les 15 autres lignes en gris, la ligne active en noir, ses stations, les étiquettes. Les tracés sont simplifiés à 0,6 px près (`shapely.simplify`) : un SVG pèse 25 Ko.
4. **Rendu PNG par Chrome sans interface**, puis conversion en niveaux de gris avec transparence (≈ 135 Ko par plan).

**Pourquoi un PNG, et pourquoi Chrome.** Un SVG affiché par `<img>` ne peut pas utiliser les polices de la page : les étiquettes sortiraient dans la police par défaut du serveur de rendu de TRMNL, qu'on ne connaît pas. Le PNG fige ce qu'on a vérifié. Chrome est déjà sur le Mac et sur les machines de GitHub Actions. Il reçoit une page HTML temporaire où la police Inter (celle du framework TRMNL, licence libre OFL, copiée dans `fonts/`) est intégrée en base64 : Chrome refuse souvent de charger une police depuis un fichier local.

**Placer les étiquettes sans chevauchement.** Les terminus d'abord (nom complet, ou nom court s'il n'y a pas la place), puis jusqu'à 5 grandes correspondances. Pour chaque étiquette, on essaie 12 positions autour du point, en préférant celles qui s'éloignent du centre du réseau, à 3 distances croissantes. Une position est valable si sa boîte (mesurée avec la vraie police par Pillow) reste dans le cadre et ne touche ni la ligne active, ni ses points, ni les étiquettes déjà posées. Les lignes grises peuvent passer sous une étiquette : un halo blanc de 7 px les efface.

**Qu'est-ce qu'une « grande correspondance » ?** Compter les seules lignes de métro donnait de mauvais choix : Gare de Lyon n'a qu'une correspondance métro (la 1), et la ligne 14 n'avait que deux étiquettes. Le jeu « gares » est désormais téléchargé tous modes confondus (1 287 objets au lieu de 409), et chaque station porte `lines_total`, son nombre de lignes ferrées : Saint-Lazare 7, Gare de Lyon 6, Châtelet 5. Est étiquetée une station d'au moins 3 lignes, par ordre décroissant, à 110 px au moins de la précédente.

**Écarts assumés par rapport au cahier des charges.**

| Point | Prévu | Retenu | Pourquoi |
| --- | --- | --- | --- |
| Ligne active | ≈ 6 px | 8 px | À 227 ppp, 6 px font 0,7 mm : trop fin à 2 m |
| Plan publié | SVG | SVG et PNG, TRMNL lit le PNG | Police maîtrisée |
| Étiquettes | nom | nom complet pour les terminus, nom court pour les correspondances | Place au centre |

### Glossaire

| Terme | Définition |
| --- | --- |
| **Lambert-93 (EPSG:2154)** | Projection officielle de la France métropolitaine, en mètres, conforme (elle conserve les angles). |
| **EPSG** | Registre qui numérote les systèmes de coordonnées : 4326 = GPS (WGS84), 2154 = Lambert-93. |
| **Emprise (bounding box)** | Le plus petit rectangle qui contient un ensemble de géométries. |
| **Transformation affine** | x' = a·x + b, y' = c·y + d : ici la mise à l'échelle et le retournement de l'axe y (le nord en haut, alors qu'en SVG y descend). |
| **Simplification (Douglas-Peucker)** | Retirer les sommets d'une ligne tant que l'écart au tracé reste sous une tolérance. |
| **Halo** | Contour blanc autour d'un texte (`paint-order: stroke`) qui le détache de ce qu'il recouvre. |
| **Police intégrée (data URI)** | Fichier de police encodé en base64 directement dans la feuille de style. |
| **OFL** | SIL Open Font License : licence libre des polices, qui autorise leur copie avec le projet. |

### Pièges rencontrés

1. **Les tramways aussi ont des indices 1 à 14.** Dans le jeu « gares » complet, `indice_lig = "3"` désigne la ligne de métro 3… et le tram T3. Toute lecture filtre maintenant sur `mode = "METRO"`.
2. **Les données IGN sont en 3D.** Les surfaces d'eau portent une altitude (x, y, z) ; le tracé SVG attendait des paires. `shapely.force_2d` avant la projection.
3. **`shapely.ops.transform` est déprécié** dans shapely 2 : `shapely.transform` applique la projection à tout un tableau de coordonnées d'un coup (numpy), bien plus vite.
4. **Une étiquette au bord du cadre.** « Rosny-Bois-Perrier », centrée au-dessus du terminus, débordait à droite. Les positions dessus/dessous existent aussi alignées sur le point.
5. **Regarder les 16 plans d'un coup.** Une planche contact (les 16 PNG réduits sur une image) montre en une fois ce que 16 ouvertures de fichier cachent : c'est là qu'on a vu la ligne 14 sans Gare de Lyon.

## Étape 4 — Le gabarit Liquid et les aperçus (2026-12-19)

### Ce que j'ai appris

**La structure imposée par le framework TRMNL.** Sur trmnl.com, la plateforme fournit l'écran (`screen`) et la vue (`view view--full`) ; le gabarit ne fournit que deux frères : un `layout` (exactement un par vue) et, en option, une `title_bar`. Le TRMNL X est un écran `screen--v2 screen--lg` de 1040 × 780 px CSS, agrandi 1,8 fois, en 16 gris, avec la police Inter Variable que TRMNL sert lui-même.

**Liquid calcule, CSS dessine.** Le gabarit compte les rangées (stations + en-têtes de branche) et en déduit le nombre de colonnes et de rangées par colonne. Une grille CSS remplie colonne par colonne (`grid-auto-flow: column`) répartit ensuite la liste, chaque rangée prenant au plus 34 px. Le tracé (rail, points, ├ et └) est fait de dégradés unis empilés en arrière-plan de chaque rangée : aucune image, aucun caractère spécial dont le rendu dépendrait de la police.

**Choisir le nom affiché sans mesurer le texte.** Liquid ne sait pas mesurer une largeur. En une colonne, le nom complet est affiché s'il fait au plus 28 caractères, sinon le nom court ; en deux colonnes, toujours le nom court. Un contrôle avec Pillow et la police Inter vérifie que rien ne déborde.

**Des aperçus fidèles sans Firefox.** `trmnlp build --png` pilote Firefox par Selenium. Mais `trmnlp build --width 1872 --height 1404` seul produit déjà le HTML avec les classes exactes du TRMNL X. Chrome sans interface le capture, Pillow le réduit à 16 gris.

**Forcer une ligne en local.** Les champs personnalisés de `.trmnlp.yml` acceptent `{{ env.X }}` : `metro_line: '{{ env.METRO_LINE }}'`, et l'URL de polling locale prend cet indice s'il est donné, l'heure sinon.

### Glossaire

| Terme | Définition |
| --- | --- |
| **`layout` / `title_bar`** | Le conteneur de contenu d'une vue et la barre de titre, frères dans la vue. |
| **Grille CSS** | Mise en page en rangées et colonnes ; `grid-auto-flow: column` remplit colonne après colonne. |
| **`minmax(0, 34px)`** | Une rangée qui grandit jusqu'à 34 px si la place le permet, et rétrécit sinon. |
| **Dégradé uni** | `linear-gradient(#000, #000)` : un rectangle noir qu'on peut placer et dimensionner en arrière-plan. |
| **Data URI** | Une ressource (ici l'icône SVG) écrite dans l'adresse elle-même : aucun appel réseau. |
| **Quantification** | Ramener chaque pixel au plus proche des 16 niveaux de gris de l'écran. |

### Pièges rencontrés

1. **Mes éléments étaient en Times.** Le framework applique Inter à ses propres classes (`title`, `label`…), pas aux éléments maison. Solution : `font-family: "Inter Variable", Inter` sur le conteneur du plugin.
2. **Les en-têtes de branche en capitales débordaient** (« VERS MAIRIE D’IV… »). Ils sont devenus « → Mairie d’Ivry », en casse normale, avec le nom court de la destination (`towards_short`, ajouté à `lines.json`).
3. **Deux colonnes de 166 px, c'est étroit.** « Le Kremlin-Bicêtre » était tronqué dans sa branche. Le second rail a été rapproché, l'écart entre colonnes réduit et la police passée à 14,5 px. Les positions des rails sont des variables CSS (`--mx`, `--bx`), réglées une fois par mode.
4. **Le bac à sable de la session empêche Ruby de joindre `127.0.0.1`.** Les commandes `trmnlp build` doivent être lancées hors bac à sable : c'est une limite de l'environnement de travail, pas du projet.


## Étape 5 — La régénération mensuelle (2026-12-19)

### Ce que j'ai appris

**Un workflow GitHub Actions, c'est le Mac rejoué sur une machine louée.** Le fichier `.github/workflows/rebuild.yml` décrit une suite d'étapes exécutées sur une machine Ubuntu neuve : récupérer le dépôt, installer Python 3.11 et les dépendances de `requirements.txt`, puis lancer les trois scripts dans l'ordre. Chrome est déjà installé sur ces machines. Deux déclencheurs : `schedule` (une expression cron, ici le 3 de chaque mois à 03:17 UTC) et `workflow_dispatch` (le bouton « Run workflow »).

**« Commiter seulement si ça a changé » demande des fichiers reproductibles.** `git diff --cached --quiet` dit s'il y a quelque chose à commiter, mais encore faut-il que deux exécutions sur les mêmes données donnent les mêmes octets. Trois obstacles l'empêchaient :
- les dates (`generated_at`, `gtfs_published`) changent tous les jours, car IDFM republie le GTFS plusieurs fois par jour même quand le métro ne change pas : les scripts comparent maintenant le contenu sans les dates avant d'écrire ;
- Chrome sur Ubuntu ne lisse pas les bords exactement comme sur Mac : un PNG n'est recalculé que si son SVG a changé ;
- Pillow ne mesurait pas le texte de la même façon sur les deux machines (voir les pièges).

**Vérifié en vrai.** Les données retéléchargées à 19 h 52 contenaient un GTFS republié à 16 h 53 (0,8 Mo de plus) : aucun fichier réécrit, aucun plan recalculé. Le premier passage en CI a, lui, commité 15 plans : c'est ce qui a révélé l'écart de Pillow.

**Le commit du robot.** Le workflow a le droit d'écrire dans le dépôt (`permissions: contents: write`) et commite sous le nom `github-actions[bot]`. Son message donne la date des données et la liste des fichiers modifiés. GitHub Pages republie le site à chaque commit de `docs/`, y compris ceux du robot.

**La règle des 60 jours.** GitHub désactive les tâches planifiées d'un dépôt public resté 60 jours sans activité. Ici, il peut se passer des mois sans changement, donc sans commit. La parade : un appel à l'API GitHub qui réactive le workflow déjà actif, ce qui remet le compteur à zéro (`permissions: actions: write`).

| Choix | Retenu | Pourquoi |
| --- | --- | --- |
| Moment | Le 3 du mois, 03:17 UTC | La nuit, loin des republications du GTFS (404 pendant quelques minutes) ; pas à l'heure pile, où GitHub prend du retard |
| Échec d'un téléchargement | Le workflow échoue | Rien n'est publié, l'ancien site reste en ligne, GitHub envoie un courriel |
| Avertissements `ÉCART` | Non bloquants | Ils viennent du jeu « gares » périmé (étape 2) ; les rendre bloquants empêcherait toute mise à jour |
| Garder la tâche active | Appel direct à l'API | Pas d'action tierce, pas de commit vide |

### Glossaire

| Terme | Définition |
| --- | --- |
| **Workflow** | Fichier YAML de `.github/workflows/` qui décrit des tâches lancées par GitHub sur ses machines. |
| **Cron** | Notation d'une heure de déclenchement : `17 3 3 * *` = minute 17, heure 3, jour 3, chaque mois, chaque jour de la semaine (en UTC). |
| **`workflow_dispatch`** | Déclenchement manuel, avec des options (ici : recalculer tous les PNG). |
| **`GITHUB_TOKEN`** | Jeton temporaire créé pour chaque exécution, avec les seuls droits déclarés dans `permissions`. Rien à stocker. |
| **Idempotent** | Qu'on lance une ou dix fois la même opération sur les mêmes données, le résultat est le même. |
| **raqm** | Bibliothèque de mise en forme du texte (crénage, scripts complexes) que Pillow utilise quand elle est installée. |

### Pièges rencontrés

1. **Pillow ne mesure pas le texte pareil sur Mac et sur Ubuntu.** Sur Ubuntu, Pillow dispose de raqm et applique le crénage de la police Inter ; sur le Mac, non. Les étiquettes placées à gauche de leur point se décalaient de 0,5 à 1 px, et la CI a commité 15 SVG modifiés au premier passage (`bfb3573`). Solution : forcer le moteur simple (`layout_engine=ImageFont.Layout.BASIC`), identique partout. Les SVG sont redevenus identiques à l'octet près.
2. **Chrome peut capturer avant d'avoir tout dessiné.** En comparant les PNG pixel par pixel, un morceau du bas du plan de la ligne 4 manquait depuis l'étape 3, sans que personne l'ait vu. La capture est maintenant refaite jusqu'à deux images identiques de suite.
3. **IDFM republie le GTFS plusieurs fois par jour**, pas seulement vers 12 h 50 : une seconde republication a eu lieu à 16 h 53 (heure de Paris) le même jour.
4. **Le robot écrit sur `main`.** Après un de ses commits, un `git push` depuis le Mac est refusé tant qu'on n'a pas fait `git pull`. C'est voulu : Git empêche d'écraser son travail.
5. **Une réponse compressée sans l'avoir demandée.** Au deuxième passage en CI, le portail IDFM a renvoyé le jeu « gares » en gzip, alors que le premier passage, quatre minutes plus tôt, l'avait reçu en clair. `json.load` a échoué sur l'octet `0x8b`. `read_json` décompresse maintenant la réponse quand elle commence par `1f 8b` ou qu'elle est annoncée en gzip.

## Étape 6 — Configuration TRMNL et bilan (2026-12-19)

### Ce que j'ai appris

**`settings.yml` est la configuration du plugin, versionnée.** Stratégie, URL de polling, fréquence, version du framework : tout ce qu'on règlerait à la main dans l'interface de TRMNL est dans `trmnl/src/settings.yml`, et `trmnlp push` l'envoie avec les gabarits. Le dépôt suffit pour recréer le plugin : sans la ligne `id:`, `trmnlp push` crée un nouveau plugin privé.

**Vérifier ce qui tourne vraiment.** `trmnlp clone` télécharge le plugin tel qu'il est enregistré chez TRMNL. Un `diff -r` avec `trmnl/src` montre s'il correspond au dépôt. Ici, les seuls écarts sont de forme (champs vides écrits `''`, fichier d'exemple ajouté par `trmnlp`).

**La rotation a un rythme de deux jours.** 16 lignes, une par heure : chaque ligne revient toutes les 16 heures. Comme 24 n'est pas un multiple de 16, elle ne revient pas à la même heure le lendemain : elle passe à trois heures différentes de la journée, et le cycle se répète tous les deux jours.

### Bilan du projet

**Ce qui a bien marché**

- **Tester d'abord l'hypothèse la plus risquée.** L'étape 0 a vérifié sur l'écran réel que TRMNL recalcule l'URL de polling à chaque interrogation, avant d'écrire la moindre ligne de traitement de données. Tout le reste reposait dessus.
- **Ne rien saisir à la main.** L'ordre des stations, les fourches et les boucles sont déduits du GTFS. Les prolongements de 2024 (lignes 11 et 14) sont arrivés tout seuls, et les prochains arriveront de la même façon.
- **Recouper par une seconde source.** La comparaison avec le jeu « gares » a confirmé les 16 listes de stations, et a montré que c'est ce jeu-là qui est périmé pour deux terminus.
- **Regarder les 16 résultats d'un coup.** Les planches contact ont révélé la ligne 14 sans Gare de Lyon (étape 3) ; la comparaison pixel par pixel, le plan incomplet de la ligne 4 (étape 5).

**Ce que je referais autrement**

- **Comparer pixel par pixel dès l'étape 3.** Le plan incomplet de la ligne 4 est resté en ligne deux étapes, et seul un hasard l'a fait découvrir.
- **Faire tourner la chaîne en CI plus tôt.** Les différences entre Mac et Ubuntu (Pillow et raqm, compression gzip inattendue) ne se voient qu'en exécutant ailleurs que sur sa machine.
