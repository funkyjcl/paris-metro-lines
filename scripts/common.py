"""Constantes et fonctions partagées par les scripts du projet."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
DOCS = ROOT / "docs"

# Les 16 lignes affichées, dans l'ordre de la rotation horaire (lines/0.json = ligne 1…).
# Les lignes 15 à 18 du Grand Paris Express sont exclues (décision du 2026-12-19).
LINES = ["1", "2", "3", "3bis", "4", "5", "6", "7", "7bis",
         "8", "9", "10", "11", "12", "13", "14"]

# Portail open data d'Île-de-France Mobilités (plateforme Opendatasoft).
IDFM_API = "https://data.iledefrance-mobilites.fr/api/explore/v2.1/catalog/datasets"
GTFS_URL = "https://eu.ftp.opendatasoft.com/stif/GTFS/IDFM-gtfs.zip"

# Géoplateforme de l'IGN, service WFS (BD TOPO).
IGN_WFS = "https://data.geopf.fr/wfs/ows"

USER_AGENT = "paris-metro-lines/0.1 (+https://github.com/funkyjcl/paris-metro-lines)"

# Lignes entièrement automatiques (sans conducteur) : 1 depuis 2012, 4 depuis 2023, 14 depuis l'origine.
AUTOMATIC = {"1", "4", "14"}

PAGES_URL = "https://funkyjcl.github.io/paris-metro-lines"

# Terminus de départ de l'affichage, quand la règle géométrique (ouest d'abord pour une ligne
# est-ouest, nord d'abord pour une ligne nord-sud) contredit l'usage RATP.
START_TERMINUS = {"3bis": "Gambetta", "12": "Mairie d’Issy"}


# --- Écriture idempotente -----------------------------------------------------------------
# La régénération mensuelle (.github/workflows/rebuild.yml) ne commite que si docs/ a changé.
# Or IDFM republie le GTFS chaque jour : une date suffirait à tout modifier. On n'écrit donc
# un fichier que si son contenu change, dates mises à part. Un fichier inchangé garde sa date.
VOLATILE_KEYS = {"generated_at", "gtfs_published"}


def _without_dates(obj):
    if isinstance(obj, dict):
        return {k: _without_dates(v) for k, v in obj.items() if k not in VOLATILE_KEYS}
    if isinstance(obj, list):
        return [_without_dates(v) for v in obj]
    return obj


def write_json(path: Path, data: dict) -> bool:
    """Écrit data en JSON, sauf si le fichier dit déjà la même chose aux dates près. Vrai si écrit."""
    if path.exists():
        try:
            if _without_dates(json.loads(path.read_text(encoding="utf-8"))) == _without_dates(data):
                return False
        except ValueError:
            pass                    # fichier illisible : on le remplace
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return True


def write_text(path: Path, text: str) -> bool:
    """Écrit text, sauf si le fichier contient déjà exactement ce texte. Vrai si écrit."""
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.write_text(text, encoding="utf-8")
    return True
