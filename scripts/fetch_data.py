"""Télécharge les données brutes dans data/raw/ et écrit data/raw/manifest.json.

Usage :
    .venv/bin/python scripts/fetch_data.py           # ne retélécharge pas le GTFS s'il est à jour
    .venv/bin/python scripts/fetch_data.py --force   # retélécharge tout

Sources :
- tracés et gares du métro : portail open data IDFM (API Opendatasoft), Licence Ouverte 2.0 ;
- GTFS IDFM (ordre des stations, branches) : Licence Mobilités ;
- Seine : IGN BD TOPO (WFS de la Géoplateforme), Licence Ouverte 2.0.

Seule la bibliothèque standard est utilisée : urllib suffit pour des GET simples.
"""

import argparse
import email.utils
import gzip
import json
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone

import certifi

from common import GTFS_URL, IDFM_API, IGN_WFS, LINES, RAW, USER_AGENT

# Le Python de python.org sur macOS n'utilise pas les certificats du système :
# on lui donne ceux de certifi, identiques sur le Mac et en CI.
SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())

# Jeux IDFM : (fichier produit, identifiant du jeu, filtre côté serveur, licence).
# Les gares sont prises tous modes confondus (RER, Transilien, tram) : le nombre de lignes
# d'une station sert à choisir les grandes correspondances à étiqueter sur les plans.
IDFM_DATASETS = [
    ("traces.geojson", "traces-du-reseau-ferre-idf", "mode='METRO'", "Licence Ouverte 2.0 (Etalab)"),
    ("gares.geojson", "emplacement-des-gares-idf", None, "Licence Ouverte 2.0 (Etalab)"),
]

# Pages de licence vérifiées le 2026-12-19 (l'adresse du texte sur doc.transport.data.gouv.fr renvoie 404).
LICENSE_URLS = {
    "Licence Ouverte 2.0 (Etalab)": "https://www.etalab.gouv.fr/licence-ouverte-open-licence/",
    "Licence Mobilités": "https://data.iledefrance-mobilites.fr/pages/licences/",
}

GTFS_ATTEMPTS = 4
GTFS_RETRY_SECONDS = 60

# Marge autour des stations pour la Seine, en degrés (~1,5 km en latitude, ~1,1 km en longitude).
SEINE_MARGIN_DEG = 0.015


def get(url: str, params: dict | None = None) -> urllib.request.addinfourl:
    """GET avec un User-Agent explicite ; lève une exception si le statut n'est pas 2xx."""
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(request, timeout=120, context=SSL_CONTEXT)


def read_json(response) -> dict:
    """Corps JSON d'une réponse, décompressé s'il arrive en gzip.

    On ne demande pas de compression, mais le 2026-12-19 le portail IDFM a renvoyé une fois le jeu
    « gares » en gzip (octets 1f 8b), sans doute depuis son cache : urllib ne décompresse pas seul.
    """
    body = response.read()
    if response.headers.get("Content-Encoding") == "gzip" or body[:2] == b"\x1f\x8b":
        body = gzip.decompress(body)
    return json.loads(body)


def save_json(name: str, data: dict) -> int:
    path = RAW / name
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path.stat().st_size


def fetch_idfm(dataset: str, where: str | None) -> tuple[dict, str]:
    """Export GeoJSON d'un jeu IDFM, filtré côté serveur sur le mode métro."""
    url = f"{IDFM_API}/{dataset}/exports/geojson"
    with get(url, {"where": where} if where else None) as response:
        data = read_json(response)
    return data, url


def fetch_gtfs(force: bool, previous: dict) -> dict:
    """Télécharge le GTFS (≈ 180 Mo) en flux, sauf s'il n'a pas changé depuis la dernière fois.

    On compare l'en-tête Last-Modified du serveur à celui noté dans le manifeste :
    une requête HEAD coûte quelques octets, le fichier 180 Mo.
    """
    path = RAW / "IDFM-gtfs.zip"
    head = urllib.request.Request(GTFS_URL, method="HEAD", headers={"User-Agent": USER_AGENT})
    # Pendant qu'IDFM republie le fichier (constaté le 2026-12-19 vers 12 h 50), l'adresse
    # renvoie 404 pendant quelques minutes : on réessaie, puis on se rabat sur la copie locale.
    for attempt in range(1, GTFS_ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(head, timeout=60, context=SSL_CONTEXT) as response:
                last_modified = response.headers["Last-Modified"]
                size = int(response.headers["Content-Length"])
            break
        except urllib.error.HTTPError as error:
            print(f"  GTFS indisponible (HTTP {error.code}), tentative {attempt}/{GTFS_ATTEMPTS}")
            if attempt < GTFS_ATTEMPTS:
                time.sleep(GTFS_RETRY_SECONDS)
    else:
        if path.exists() and previous:
            print("  GTFS introuvable : copie locale conservée")
            return previous
        sys.exit("GTFS introuvable et aucune copie locale : réessayer plus tard")

    if not force and path.exists() and previous.get("last_modified") == last_modified:
        print(f"  GTFS inchangé depuis {last_modified}, conservé")
        done = path.stat().st_size
    else:
        done = 0
        with get(GTFS_URL) as response, path.open("wb") as out:
            while chunk := response.read(1 << 20):
                out.write(chunk)
                done += len(chunk)
                print(f"\r  GTFS : {done / 1e6:6.1f} / {size / 1e6:.1f} Mo", end="", flush=True)
        print()
    if done != size:
        sys.exit(f"GTFS incomplet : {done} octets, {size} attendus (relancer avec --force)")
    return {
        "file": path.name,
        "url": GTFS_URL,
        "license": "Licence Mobilités",
        "license_url": LICENSE_URLS["Licence Mobilités"],
        "source_page": "https://data.iledefrance-mobilites.fr/explore/dataset/offre-horaires-tc-gtfs-idfm/",
        "last_modified": last_modified,
        "published": email.utils.parsedate_to_datetime(last_modified).date().isoformat(),
        "bytes": done,
    }


def seine_bbox(gares: dict) -> tuple[float, float, float, float]:
    """Emprise des stations des 16 lignes, élargie d'une marge : (lon_min, lat_min, lon_max, lat_max)."""
    points = [f["geometry"]["coordinates"] for f in gares["features"]
              if f["properties"]["mode"] == "METRO" and f["properties"]["indice_lig"] in LINES]
    lons, lats = zip(*points)
    m = SEINE_MARGIN_DEG
    return (min(lons) - m, min(lats) - m, max(lons) + m, max(lats) + m)


def fetch_wfs(typename: str, cql: str) -> tuple[dict, str]:
    """GetFeature WFS 2.0 en GeoJSON, filtré par une expression CQL.

    Attention à l'ordre des axes : dans BBOX(...,'EPSG:4326') en CQL, c'est longitude puis latitude.
    """
    params = {
        "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature",
        "TYPENAMES": typename, "OUTPUTFORMAT": "application/json",
        "SRSNAME": "EPSG:4326", "CQL_FILTER": cql, "COUNT": "5000",
    }
    with get(IGN_WFS, params) as response:
        data = read_json(response)
    if data.get("numberMatched", 0) > data.get("numberReturned", 0):
        sys.exit(f"{typename} : {data['numberMatched']} objets, pagination nécessaire")
    return data, IGN_WFS


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true", help="retélécharger le GTFS même s'il est à jour")
    args = parser.parse_args()

    RAW.mkdir(parents=True, exist_ok=True)
    manifest_path = RAW / "manifest.json"
    previous = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    manifest = {"fetched_at": now, "files": {}}

    for name, dataset, where, license_ in IDFM_DATASETS:
        print(f"IDFM {dataset}")
        data, url = fetch_idfm(dataset, where)
        size = save_json(name, data)
        manifest["files"][name] = {"url": url, "dataset": dataset, "license": license_,
                                   "license_url": LICENSE_URLS[license_],
                                   "source_page": f"https://data.iledefrance-mobilites.fr/explore/dataset/{dataset}/",
                                   "features": len(data["features"]), "bytes": size}
        counts = Counter(f["properties"]["indice_lig"] for f in data["features"]
                         if f["properties"]["mode"] == "METRO")
        kept = sum(counts[line] for line in LINES)
        ignored = {k: v for k, v in counts.items() if k not in LINES}
        print(f"  {len(data['features'])} objets, dont {sum(counts.values())} de métro, "
              f"{kept} sur les 16 lignes ; métro écarté : {ignored}")
        manifest["files"][name]["per_line"] = {line: counts[line] for line in LINES}

    print("GTFS IDFM")
    manifest["files"]["IDFM-gtfs.zip"] = fetch_gtfs(args.force, previous.get("files", {}).get("IDFM-gtfs.zip", {}))

    gares = json.loads((RAW / "gares.geojson").read_text())
    lon0, lat0, lon1, lat1 = seine_bbox(gares)
    bbox_cql = f"BBOX(geometrie,{lon0:.4f},{lat0:.4f},{lon1:.4f},{lat1:.4f},'EPSG:4326')"
    manifest["seine_bbox"] = [round(v, 4) for v in (lon0, lat0, lon1, lat1)]

    for name, typename, cql in [
        ("eau_surfaces.geojson", "BDTOPO_V3:surface_hydrographique", f"nature='Ecoulement naturel' AND {bbox_cql}"),
        ("seine_axe.geojson", "BDTOPO_V3:cours_d_eau", f"toponyme='la Seine' AND {bbox_cql}"),
    ]:
        print(f"IGN {typename}")
        data, url = fetch_wfs(typename, cql)
        size = save_json(name, data)
        manifest["files"][name] = {"url": url, "typename": typename, "cql": cql,
                                   "license": "Licence Ouverte 2.0 (Etalab)",
                                   "license_url": LICENSE_URLS["Licence Ouverte 2.0 (Etalab)"],
                                   "source_page": "https://geoservices.ign.fr/bdtopo",
                                   "features": len(data["features"]), "bytes": size}
        print(f"  {len(data['features'])} objets")

    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Manifeste : {manifest_path.relative_to(RAW.parent.parent)}")


if __name__ == "__main__":
    main()
