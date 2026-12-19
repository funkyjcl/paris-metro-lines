"""Produit docs/lines.json et docs/lines/0.json … 15.json à partir de data/raw/.

Usage :
    .venv/bin/python scripts/build_lines.py

Principe :
1. GTFS : pour chaque ligne et chaque sens, les suites de stations parcourues par les trajets
   (« variantes »). On garde les variantes maximales, celles qui ne sont pas contenues dans
   une autre (les services partiels, les stations fermées pour travaux sont ainsi écartés),
   et assez fréquentes (les trajets de dépôt sont écartés).
2. Les deux sens sont mis dans le même ordre (le sens 1 est retourné), puis appariés par
   terminus et fusionnés : les stations communes forment le tronc, les écarts entre deux
   stations communes sont des boucles à sens unique (ligne 10 à Auteuil, 7bis à Danube).
3. Deux parcours qui partagent un début forment une fourche (lignes 7 et 13).
4. Noms, correspondances et dates viennent du jeu « gares » IDFM, joint par la zone de
   correspondance : parent_station du GTFS (IDFM:71885) = id_ref_zdc des gares (71885).

Aucune liste de stations n'est saisie à la main. scripts/short_names.toml ne contient que
des abréviations d'affichage.
"""

import csv
import io
import json
import re
import sys
import tomllib
import zipfile
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from common import AUTOMATIC, DOCS, LINES, PAGES_URL, RAW, START_TERMINUS, write_json

SHORT_MAX = 18          # longueur maximale d'un nom court
MIN_SHARE = 0.10        # part minimale des trajets d'un sens pour qu'une variante compte
SHORT_NAMES = Path(__file__).with_name("short_names.toml")

ABBREVIATIONS = [("Saint-", "St-"), ("Sainte-", "Ste-"), ("Porte de ", "Pte de "),
                 ("Porte d’", "Pte d’"), ("Porte des ", "Pte des ")]


# --- Noms -----------------------------------------------------------------------------

def clean(name: str) -> str:
    """Normalisation mécanique des noms IDFM, sans changer leur contenu.

    Espace invisible supprimée, apostrophe typographique, tiret espacé → tiret demi-cadratin
    (« Villejuif - Louis Aragon » → « Villejuif–Louis Aragon »).
    """
    name = name.replace("​", "").replace("'", "’")
    name = re.sub(r"\s+[-–]\s+", "–", name)
    return re.sub(r"\s+", " ", name).strip()


def name_key(name: str) -> str:
    """Clé qui ignore la casse, les espaces et les tirets : « Montparnasse Bienvenüe »
    et « Montparnasse-Bienvenüe » ont la même."""
    return re.sub(r"[\s\-–]", "", name.casefold())


def abbreviate(name: str) -> str:
    for long, short in ABBREVIATIONS:
        name = name.replace(long, short)
    return name


def short_name(name: str, overrides: dict[str, str], communes: set[str]) -> str:
    """Nom court (≤ SHORT_MAX) : abréviation choisie à la main, sinon règles, sinon erreur.

    Règles, dans l'ordre : abréviations usuelles (St-, Pte de…) ; pour un nom composé
    « A–B », B si A est une commune qui a plusieurs stations (Villejuif–Louis Aragon →
    Louis Aragon), sinon A (Palais Royal–Musée du Louvre → Palais Royal).
    """
    if name in overrides:
        return overrides[name]
    if len(name) <= SHORT_MAX:
        return name
    candidates = [abbreviate(name)]
    if "–" in name:
        first, last = name.split("–")[0], name.split("–")[-1]
        candidates += [last] if first in communes else [first, last]
    for candidate in candidates + [abbreviate(c) for c in candidates]:
        if len(candidate) <= SHORT_MAX:
            return candidate
    raise LookupError(name)


def shared_first_segments(names) -> set[str]:
    """Premiers segments « A » portés par au moins deux noms « A–… » : des communes."""
    counts = Counter(n.split("–")[0] for n in names if "–" in n)
    return {first for first, n in counts.items() if n >= 2}


# --- Lecture des sources ----------------------------------------------------------------

def read_stations() -> dict:
    """Jeu « gares » : pour chaque zone de correspondance, nom, lignes, date, coordonnées.

    Le jeu contient tous les modes ferrés. Attention : les tramways ont aussi des indices
    « 1 » à « 14 » (T1, T2…), d'où le filtre sur le mode. Les autres modes ne servent qu'à
    compter les lignes de chaque station (lines_total), pour repérer les grandes correspondances.
    """
    features = json.loads((RAW / "gares.geojson").read_text())["features"]
    names = defaultdict(Counter)
    stations = {}
    all_lines = defaultdict(set)
    for f in features:
        p = f["properties"]
        all_lines[f"IDFM:{p['id_ref_zdc']}"].add(p["res_com"])
    for f in features:
        p = f["properties"]
        line = p["indice_lig"]
        if p["mode"] != "METRO" or line not in LINES:
            continue
        zdc = f"IDFM:{p['id_ref_zdc']}"
        names[zdc][clean(p["nom_gares"])] += 1
        s = stations.setdefault(zdc, {"lines": set(), "opened": {}, "terminus_of": set(),
                                      "lines_total": len(all_lines[zdc])})
        s["lines"].add(line)
        s["opened"][line] = int(p["date_mise"][:4]) if p["date_mise"] else None
        if p["termetro"] not in (None, "0"):      # le champ vaut « METRO 7 », pas « 1 »
            s["terminus_of"].add(line)
    for zdc, counter in names.items():
        # Un seul nom par station : le plus fréquent parmi les écritures équivalentes.
        keys = {name_key(n) for n in counter}
        if len(keys) > 1:
            sys.exit(f"{zdc} : noms différents dans une même zone {dict(counter)}")
        stations[zdc]["name"] = sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    return stations


def read_patterns() -> dict:
    """GTFS : {(ligne, sens): Counter({(zdc, zdc, …): nombre de trajets})}.

    stop_times.txt fait 1,3 Go décompressé : on le lit en flux, sans l'extraire, et on ne
    décode que les lignes dont le trip_id (première colonne) appartient au métro.
    """
    z = zipfile.ZipFile(RAW / "IDFM-gtfs.zip")

    def rows(name):
        return csv.DictReader(io.TextIOWrapper(z.open(name), "utf-8-sig"))

    routes = {r["route_id"]: r["route_short_name"].replace("B", "bis")
              for r in rows("routes.txt") if r["route_type"] == "1"}
    missing = set(LINES) - set(routes.values())
    if missing:
        sys.exit(f"Lignes absentes du GTFS : {missing}")
    trips = {r["trip_id"]: (routes[r["route_id"]], r["direction_id"])
             for r in rows("trips.txt") if r["route_id"] in routes}
    parent = {r["stop_id"]: r["parent_station"] for r in rows("stops.txt")}

    stops = defaultdict(list)
    with z.open("stop_times.txt") as f:
        header = f.readline().decode("utf-8-sig").strip().split(",")
        assert header[0] == "trip_id", header
        i_stop, i_seq = header.index("stop_id"), header.index("stop_sequence")
        for raw in f:
            trip_id = raw[:raw.index(b",")].decode()
            if trip_id in trips:
                cols = raw.decode().split(",")
                stops[trip_id].append((int(cols[i_seq]), parent[cols[i_stop]]))

    patterns = defaultdict(Counter)
    for trip_id, seq in stops.items():
        patterns[trips[trip_id]][tuple(zdc for _, zdc in sorted(seq))] += 1
    return patterns


# --- Topologie d'une ligne ---------------------------------------------------------------

def is_subsequence(short: tuple, long: tuple) -> bool:
    it = iter(long)
    return all(x in it for x in short)


def maximal(counter: Counter) -> list[tuple]:
    """Variantes fréquentes qui ne sont contenues dans aucune autre."""
    total = sum(counter.values())
    frequent = [p for p, n in counter.items() if n >= MIN_SHARE * total]
    return [p for p in frequent
            if not any(p != o and is_subsequence(p, o) for o in frequent)]


def lcs(a: tuple, b: tuple) -> list:
    """Plus longue sous-suite commune (programmation dynamique, listes de < 40 éléments)."""
    n, m = len(a), len(b)
    t = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            t[i][j] = t[i + 1][j + 1] + 1 if a[i] == b[j] else max(t[i + 1][j], t[i][j + 1])
    out, i, j = [], 0, 0
    while i < n and j < m:
        if a[i] == b[j]:
            out.append(a[i]); i += 1; j += 1
        elif t[i + 1][j] >= t[i][j + 1]:
            i += 1
        else:
            j += 1
    return out


def merge(a: tuple, b: tuple, towards_a: str, towards_b: str) -> list:
    """Fusionne deux parcours dans le même ordre géographique.

    Renvoie une liste de segments : ("common", [zdc…]) ou ("loop", {vers: [zdc…], vers: […]}).
    towards_a / towards_b : terminus vers lequel roulent les trains de chaque parcours.
    """
    anchors = lcs(a, b)
    segments, ia, ib = [], 0, 0
    for zdc in anchors:
        ja, jb = a.index(zdc, ia), b.index(zdc, ib)
        only_a, only_b = list(a[ia:ja]), list(b[ib:jb])
        if only_a or only_b:
            segments.append(("loop", {towards_a: only_a, towards_b: only_b}))
        if segments and segments[-1][0] == "common":
            segments[-1][1].append(zdc)
        else:
            segments.append(("common", [zdc]))
        ia, ib = ja + 1, jb + 1
    if a[ia:] or b[ib:]:
        sys.exit(f"Parcours qui ne se terminent pas au même endroit : {a[ia:]} / {b[ib:]}")
    return segments


def flatten(segments: list) -> list:
    return [z for kind, s in segments for z in (s if kind == "common" else [])]


def topology(line: str, patterns: dict, stations: dict) -> tuple[list, list]:
    """Renvoie (sections, termini) d'une ligne, sections dans l'ordre d'affichage."""
    forward = maximal(patterns[(line, "0")])
    backward = [tuple(reversed(p)) for p in maximal(patterns[(line, "1")])]

    routes = []
    for a in forward:
        partner = [b for b in backward if (b[0], b[-1]) == (a[0], a[-1])]
        if len(partner) != 1:
            sys.exit(f"Ligne {line} : pas de parcours retour unique pour {a[0]} → {a[-1]}")
        b = partner[0]
        # a roule vers a[-1] ; b, retourné pour l'ordre géographique, roule vers b[0].
        routes.append(merge(a, b, towards_a=a[-1], towards_b=b[0]))
    if len(routes) != len(backward):
        sys.exit(f"Ligne {line} : {len(forward)} parcours aller, {len(backward)} retour")

    termini = sorted({z for r in routes for z in (flatten(r)[0], flatten(r)[-1])})

    if len(routes) == 1:
        segments = routes[0]
        first, last = flatten(segments)[0], flatten(segments)[-1]
        if line in START_TERMINUS:                 # usage RATP, voir common.py
            start_last = stations[last]["name"] == START_TERMINUS[line]
        else:
            start_last = start_terminus(stations[first], stations[last]) is stations[last]
        if start_last:
            segments = reverse(segments)
        return to_sections(segments), termini

    if len(routes) != 2 or any(kind == "loop" for r in routes for kind, _ in r):
        sys.exit(f"Ligne {line} : topologie non prévue ({len(routes)} parcours)")
    paths = [flatten(r) for r in routes]
    if paths[0][0] != paths[1][0]:                 # tronc à la fin : on retourne tout
        paths = [p[::-1] for p in paths]
    trunk = []
    for x, y in zip(*paths):
        if x != y:
            break
        trunk.append(x)
    branches = sorted((p[len(trunk):] for p in paths), key=lambda p: stations[p[-1]]["name"])
    return [{"kind": "common", "stations": trunk},
            {"kind": "fork", "branches": [{"towards": p[-1], "stations": p} for p in branches]}], termini


def reverse(segments: list) -> list:
    out = []
    for kind, s in reversed(segments):
        out.append((kind, s[::-1] if kind == "common" else {k: v[::-1] for k, v in s.items()}))
    return out


def to_sections(segments: list) -> list:
    sections = []
    for kind, s in segments:
        if kind == "common":
            sections.append({"kind": "common", "stations": s})
        else:
            sections.append({"kind": "loop", "branches": [{"towards": t, "stations": z}
                                                          for t, z in s.items()]})
    return sections


def start_terminus(s1: dict, s2: dict) -> dict:
    """Terminus par lequel commencer l'affichage d'une ligne sans fourche.

    Ligne surtout est-ouest : on part de l'ouest ; surtout nord-sud : on part du nord.
    """
    (x1, y1), (x2, y2) = s1["coords"], s2["coords"]
    if abs(x2 - x1) * 0.66 >= abs(y2 - y1):        # 1° de longitude ≈ 0,66° de latitude à Paris
        return s1 if x1 <= x2 else s2
    return s1 if y1 >= y2 else s2


# --- Assemblage ---------------------------------------------------------------------------

def station_json(zdc: str, line: str, stations: dict, termini: list, overrides: dict) -> dict:
    s = stations[zdc]
    communes = shared_first_segments(st["name"] for st in stations.values())
    return {
        "id": zdc,
        "name": s["name"],
        "short_name": short_name(s["name"], overrides, communes),
        "terminus": zdc in termini,
        "connections": [l for l in LINES if l in s["lines"] and l != line],
        "lines_total": s["lines_total"],         # lignes ferrées, tous modes (RER, train, tram…)
    }


def build_line(index: int, line: str, patterns: dict, stations: dict, overrides: dict) -> dict:
    sections, termini = topology(line, patterns, stations)
    ids = []
    for section in sections:
        if section["kind"] == "common":
            ids += section["stations"]
            section["stations"] = [station_json(z, line, stations, termini, overrides)
                                   for z in section["stations"]]
        else:
            for branch in section["branches"]:
                ids += branch["stations"]
                # Nom court de la destination, pour l'en-tête de branche de l'écran (« vers Louis Aragon »).
                towards = station_json(branch["towards"], line, stations, termini, overrides)
                branch["towards"] = towards["name"]
                branch["towards_short"] = towards["short_name"]
                branch["stations"] = [station_json(z, line, stations, termini, overrides)
                                      for z in branch["stations"]]

    kinds = {s["kind"] for s in sections}
    features = [f"{len(set(ids))} stations"]
    if "fork" in kinds:
        features.append("2 branches")
    if "loop" in kinds:
        features.append("boucle à sens unique")
    if line in AUTOMATIC:
        features.append("automatique")

    data = {
        "index": index,
        "id": line,
        "name": f"Ligne {line}",
        "subtitle": " · ".join(features),
        "station_count": len(set(ids)),
        "termini": [stations[z]["name"] for z in termini],
        "automatic": line in AUTOMATIC,
        "oldest_station_year": min(y for z in ids if (y := stations[z]["opened"].get(line))),
        "map_url": f"{PAGES_URL}/maps/{line}.png",
        "sections": sections,
    }
    # Champs simples du cahier des charges, pour les lignes à fourche.
    if "fork" in kinds:
        data["trunk"] = [s["name"] for s in sections[0]["stations"]]
        data["branches"] = [{"label": b["towards"], "stations": [s["name"] for s in b["stations"]]}
                            for b in sections[1]["branches"]]
    return data, ids


def main() -> None:
    manifest = json.loads((RAW / "manifest.json").read_text())
    overrides = tomllib.loads(SHORT_NAMES.read_text())["short_names"]
    stations = read_stations()
    for f in json.loads((RAW / "gares.geojson").read_text())["features"]:
        zdc = f"IDFM:{f['properties']['id_ref_zdc']}"
        if zdc in stations and f["properties"]["mode"] == "METRO":
            stations[zdc]["coords"] = f["geometry"]["coordinates"]
    patterns = read_patterns()

    source = {
        "producer": "Île-de-France Mobilités — open data",
        "gtfs_published": manifest["files"]["IDFM-gtfs.zip"]["published"],
        "license": "Licence Mobilités",
        "license_url": manifest["files"]["IDFM-gtfs.zip"]["license_url"],
        "notice": "Contient des informations du jeu « Horaires prévus sur les lignes de transport en "
                  "commun d’Île-de-France (GTFS) » d’Île-de-France Mobilités, mises à disposition aux "
                  "conditions de la Licence Mobilités.",
        "dataset_url": manifest["files"]["IDFM-gtfs.zip"]["source_page"],
        "code": "https://github.com/funkyjcl/paris-metro-lines",
    }

    # Tous les noms longs sans abréviation possible, d'un coup, avant de construire quoi que ce soit.
    missing_short = []
    communes = shared_first_segments(s["name"] for s in stations.values())
    for s in stations.values():
        try:
            short_name(s["name"], overrides, communes)
        except LookupError:
            missing_short.append(s["name"])
    if missing_short:
        sys.exit("Noms trop longs sans abréviation, à ajouter dans short_names.toml :\n  "
                 + "\n  ".join(sorted(missing_short, key=len)))

    lines, problems = [], []
    for index, line in enumerate(LINES):
        data, ids = build_line(index, line, patterns, stations, overrides)
        # Contrôle croisé : mêmes stations que le jeu « gares », mêmes terminus.
        expected = {z for z, s in stations.items() if line in s["lines"]}
        if set(ids) != expected:
            problems.append(f"ligne {line} : en trop {set(ids) - expected}, manquantes {expected - set(ids)}")
        expected_termini = {stations[z]["name"] for z, s in stations.items() if line in s["terminus_of"]}
        if set(data["termini"]) != expected_termini:
            problems.append(f"ligne {line} : terminus {data['termini']} ≠ gares {sorted(expected_termini)}")
        lines.append(data)

    unused = set(overrides) - {s["name"] for s in stations.values()}
    if unused:
        print(f"Abréviations inutilisées (nom changé chez IDFM ?) : {sorted(unused)}")
    for p in problems:
        print("ÉCART", p)

    # Écriture seulement si le contenu change, dates mises à part (voir common.write_json).
    (DOCS / "lines").mkdir(parents=True, exist_ok=True)
    written = []
    for data in lines:
        path = DOCS / "lines" / f"{data['index']}.json"
        if write_json(path, {**data, "source": source}):
            written.append(path.name)
    index = {"generated_at": date.today().isoformat(), "source": source,
             "rotation": "lines/N.json, N = (temps Unix // 3600) mod 16", "lines": lines}
    if write_json(DOCS / "lines.json", index):
        written.append("lines.json")

    print(f"{'#':>2} {'ligne':>5}  {'stations':>8}  sous-titre")
    for d in lines:
        size = (DOCS / "lines" / f"{d['index']}.json").stat().st_size
        print(f"{d['index']:>2} {d['id']:>5}  {d['station_count']:>8}  {d['subtitle']}  ({size / 1000:.1f} Ko)")
    print(f"docs/lines.json : {(DOCS / 'lines.json').stat().st_size / 1000:.1f} Ko")
    print(f"Fichiers réécrits : {', '.join(written) if written else 'aucun (contenu inchangé)'}")


if __name__ == "__main__":
    main()
