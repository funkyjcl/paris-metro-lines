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
