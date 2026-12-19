"""Produit docs/maps/<ligne>.svg et docs/maps/<ligne>.png à partir de data/raw/ et docs/lines.json.

Usage :
    .venv/bin/python scripts/build_maps.py            # les 16 lignes
    .venv/bin/python scripts/build_maps.py 7 10 14    # quelques lignes
    .venv/bin/python scripts/build_maps.py --force    # recalcule tous les PNG (rendu modifié)

Principe :
- tout est projeté en Lambert-93 (EPSG:2154, en mètres), puis mis à l'échelle dans un cadre
  de WIDTH × HEIGHT pixels réels du TRMNL X ;
- l'emprise est la même pour les 16 lignes : Paris ne bouge pas d'un plan à l'autre ;
- le SVG est la source ; le PNG en est le rendu par Chrome sans interface, avec la police
  Inter intégrée, pour que l'écran affiche exactement ce qu'on a vérifié ;
- un PNG n'est recalculé que si son SVG a changé (ou s'il manque) : Chrome sur Ubuntu ne lisse
  pas les bords exactement comme sur Mac, et la régénération mensuelle ne doit commiter que de
  vrais changements de plan. Après une modification du rendu PNG lui-même, passer --force.
"""

import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
from html import escape
from pathlib import Path

import numpy as np
import shapely
from PIL import Image, ImageFont
from pyproj import Transformer
from shapely import affinity
from shapely.geometry import LineString, MultiLineString, Point, Polygon, box, shape
from shapely.ops import unary_union

from common import DOCS, LINES, RAW, ROOT, write_text

# --- Réglages, en pixels réels de l'écran (TRMNL X : 1872 × 1404, environ 227 ppp) ---------
WIDTH, HEIGHT = 1230, 1300      # zone du plan (66 % de la largeur de l'écran)
PAD_X, PAD_Y = 24, 24           # marge minimale autour du réseau
SIMPLIFY_PX = 0.6               # tolérance de simplification des tracés

ACTIVE_COLOR, OTHER_COLOR, SEINE_COLOR = "#000", "#B9B8B2", "#D2D1CB"
ACTIVE_WIDTH, OTHER_WIDTH = 8, 2      # 8 px ≈ 0,9 mm à 227 ppp : lisible à 2 m (6 px prévus, trop fins)
STATION_R, STATION_STROKE = 7, 3          # point blanc cerclé de noir
TERMINUS_R, TERMINUS_STROKE = 10, 4

FONTS = ROOT / "fonts"
LABEL_FONT = ("Inter-SemiBold.ttf", 600, 30)     # fichier, graisse CSS, taille en px
TERMINUS_FONT = ("Inter-Bold.ttf", 700, 34)
HALO = 7                        # contour blanc autour du texte, en px
LABEL_GAPS = (8, 22, 36)        # écarts essayés entre le point et l'étiquette
MAX_EXTRA_LABELS = 5            # grandes correspondances étiquetées, en plus des terminus
MIN_LABEL_SPACING = 110         # distance minimale entre deux stations étiquetées

TO_L93 = Transformer.from_crs("EPSG:4326", "EPSG:2154", always_xy=True)


# --- Données ----------------------------------------------------------------------------

def project(geom):
    """WGS84 → Lambert-93. force_2d : les données IGN portent une altitude (z) inutile ici."""
    def to_l93(coords: np.ndarray) -> np.ndarray:
        return np.column_stack(TO_L93.transform(coords[:, 0], coords[:, 1]))
    return shapely.transform(shapely.force_2d(geom), to_l93)


def load_tracks() -> dict:
    """{ligne: MultiLineString en Lambert-93}, tronçons fusionnés."""
    parts = {line: [] for line in LINES}
    for f in json.loads((RAW / "traces.geojson").read_text())["features"]:
        line = f["properties"]["indice_lig"]
        if line in parts:
            parts[line].append(project(shape(f["geometry"])))
    return {line: unary_union(geoms) for line, geoms in parts.items()}


def load_station_points() -> dict:
    """{(ligne, zdc): Point en Lambert-93} : la position de la station sur cette ligne."""
    points = {}
    for f in json.loads((RAW / "gares.geojson").read_text())["features"]:
        p = f["properties"]
        if p["mode"] == "METRO" and p["indice_lig"] in LINES:     # les trams aussi ont des indices 1…14
            points[(p["indice_lig"], f"IDFM:{p['id_ref_zdc']}")] = project(shape(f["geometry"]))
    return points


def load_seine() -> Polygon:
    """Surfaces d'écoulement naturel qui touchent l'axe « la Seine » (écarte Marne et canaux)."""
    axis = unary_union([project(shape(f["geometry"]))
                        for f in json.loads((RAW / "seine_axe.geojson").read_text())["features"]])
    surfaces = [project(shape(f["geometry"]))
                for f in json.loads((RAW / "eau_surfaces.geojson").read_text())["features"]]
    return unary_union([s for s in surfaces if s.intersects(axis.buffer(30))])


# --- Mise à l'échelle -------------------------------------------------------------------

class Frame:
    """Passage Lambert-93 (m) → pixels de l'image, y vers le bas, réseau centré."""

    def __init__(self, bounds):
        minx, miny, maxx, maxy = bounds
        self.scale = min((WIDTH - 2 * PAD_X) / (maxx - minx), (HEIGHT - 2 * PAD_Y) / (maxy - miny))
        self.ox = (WIDTH - (maxx - minx) * self.scale) / 2 - minx * self.scale
        self.oy = (HEIGHT - (maxy - miny) * self.scale) / 2 + maxy * self.scale

    def __call__(self, geom):
        # x' = s·x + ox ; y' = -s·y + oy (le nord en haut)
        return affinity.affine_transform(geom, [self.scale, 0, 0, -self.scale, self.ox, self.oy])


# --- SVG ---------------------------------------------------------------------------------

def fmt(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".")


def path_d(geom) -> str:
    """Attribut d d'un <path> pour des lignes ou des polygones (trous compris)."""
    if geom.is_empty:
        return ""
    if isinstance(geom, (MultiLineString,)) or geom.geom_type in ("MultiPolygon", "GeometryCollection"):
        return " ".join(path_d(g) for g in geom.geoms)
    if isinstance(geom, LineString):
        xs, ys = geom.xy
        return "M" + " L".join(f"{fmt(x)} {fmt(y)}" for x, y in zip(xs, ys))
    if isinstance(geom, Polygon):
        rings = [geom.exterior, *geom.interiors]
        return " ".join("M" + " L".join(f"{fmt(x)} {fmt(y)}" for x, y in r.coords[:-1]) + " Z" for r in rings)
    return ""


# --- Étiquettes ----------------------------------------------------------------------------

def font(spec) -> ImageFont.FreeTypeFont:
    # Moteur de mise en forme fixé : Pillow utilise raqm (crénage HarfBuzz) quand il est présent,
    # c'est le cas sur Ubuntu et pas sur le Mac. Les largeurs mesurées différaient alors d'un
    # pixel, et les SVG produits par la CI aussi. Le moteur simple donne partout le même résultat.
    return ImageFont.truetype(str(FONTS / spec[0]), spec[2], layout_engine=ImageFont.Layout.BASIC)


# Directions candidates (dx, dy, alignement) : à droite, à gauche, diagonales, puis dessus et
# dessous, centrés ou alignés sur le point (utile au bord du cadre).
DIRECTIONS = [(1, 0, 0), (-1, 0, 0), (0.7, -0.7, 0), (-0.7, -0.7, 0), (0.7, 0.7, 0), (-0.7, 0.7, 0),
              (0, -1, 0), (0, 1, 0), (0, -1, -1), (0, 1, -1), (0, -1, 1), (0, 1, 1)]


def label_box(x, y, r, direction, text, ft, extra_gap):
    """Boîte de l'étiquette (shapely) et position de la ligne de base pour une direction donnée."""
    left, top, right, bottom = ft.getbbox(text, anchor="ls")    # top < 0 : au-dessus de la ligne de base
    w, h = right - left, bottom - top
    dx, dy, align = direction                                    # align : -1 finit au point, 1 y commence
    gap = r + extra_gap
    cx = x + dx * (gap + w / 2) if dx else x + align * (w / 2 - r)  # centre de la boîte
    cy = y + dy * (gap + h / 2) if dy else y
    bx0, by0 = cx - w / 2, cy - h / 2
    baseline = (bx0 - left, by0 - top)
    return box(bx0 - HALO / 2, by0 - HALO / 2, bx0 + w + HALO / 2, by0 + h + HALO / 2), baseline


def place_label(x, y, r, text, ft, obstacles, center):
    """Première position libre, en préférant celle qui s'éloigne du centre du réseau."""
    vx, vy = x - center[0], y - center[1]
    norm = (vx * vx + vy * vy) ** 0.5 or 1
    ranked = sorted(DIRECTIONS, key=lambda d: -(d[0] * vx + d[1] * vy) / norm - (0.3 if d[1] == 0 else 0))
    canvas = box(0, 0, WIDTH, HEIGHT)
    for extra_gap in LABEL_GAPS:
        for direction in ranked:
            b, baseline = label_box(x, y, r, direction, text, ft, extra_gap)
            if canvas.contains(b) and not b.intersects(obstacles):
                return b, baseline
    return None, None


# --- Une ligne ------------------------------------------------------------------------------

def render_svg(line: dict, tracks: dict, points: dict, seine, frame: Frame) -> str:
    lid = line["id"]
    active = frame(tracks[lid]).simplify(SIMPLIFY_PX)
    others = [frame(tracks[l]).simplify(SIMPLIFY_PX) for l in LINES if l != lid]
    seine_px = frame(seine).simplify(SIMPLIFY_PX).intersection(box(0, 0, WIDTH, HEIGHT))

    stations = [s for section in line["sections"]
                for s in section.get("stations", []) + [x for b in section.get("branches", []) for x in b["stations"]]]
    dots = []
    for s in stations:
        p = frame(points[(lid, s["id"])])
        r, stroke = (TERMINUS_R, TERMINUS_STROKE) if s["terminus"] else (STATION_R, STATION_STROKE)
        dots.append((s, p.x, p.y, r, stroke))

    # Obstacles : la ligne active (épaisseur + marge) et tous ses points.
    obstacles = unary_union([active.buffer(ACTIVE_WIDTH / 2 + 3)]
                            + [Point(x, y).buffer(r + stroke) for _, x, y, r, stroke in dots])
    center = ((active.bounds[0] + active.bounds[2]) / 2, (active.bounds[1] + active.bounds[3]) / 2)

    labels, labelled = [], []
    # 1. Terminus, toujours. 2. Grandes correspondances, par nombre de lignes, bien réparties.
    termini = [d for d in dots if d[0]["terminus"]]
    # Grandes correspondances : au moins 3 lignes ferrées (métro, RER, train, tram) dans la station.
    hubs = sorted((d for d in dots if not d[0]["terminus"] and d[0]["lines_total"] >= 3),
                  key=lambda d: (-d[0]["lines_total"], d[0]["name"]))
    for kind, candidates in (("terminus", termini), ("hub", hubs)):
        spec = TERMINUS_FONT if kind == "terminus" else LABEL_FONT
        ft = font(spec)
        for s, x, y, r, stroke in candidates:
            if kind == "hub":
                if len([l for l in labels if l[3] == "hub"]) >= MAX_EXTRA_LABELS:
                    break
                if any(((x - lx) ** 2 + (y - ly) ** 2) ** 0.5 < MIN_LABEL_SPACING for lx, ly in labelled):
                    continue
            # Terminus : le nom complet si la place le permet, sinon le nom court.
            texts = [s["name"], s["short_name"]] if kind == "terminus" else [s["short_name"]]
            for text in dict.fromkeys(texts):
                b, baseline = place_label(x, y, r + stroke / 2, text, ft, obstacles, center)
                if b is not None:
                    break
            if b is None:
                print(f"  ligne {lid} : pas de place pour « {s['short_name']} »")
                continue
            obstacles = obstacles.union(b)
            labels.append((text, baseline, spec, kind))
            labelled.append((x, y))

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
           f'viewBox="0 0 {WIDTH} {HEIGHT}">',
           f'<title>Ligne {escape(lid)} du métro parisien — données IDFM, IGN</title>',
           '<style>text{font-family:Inter,sans-serif;paint-order:stroke;stroke:#fff;'
           f'stroke-width:{HALO}px;stroke-linejoin:round;fill:#000}}</style>',
           f'<path d="{path_d(seine_px)}" fill="{SEINE_COLOR}" fill-rule="evenodd"/>',
           f'<g fill="none" stroke="{OTHER_COLOR}" stroke-width="{OTHER_WIDTH}" stroke-linecap="round" '
           f'stroke-linejoin="round">' + "".join(f'<path d="{path_d(g)}"/>' for g in others) + "</g>",
           f'<path d="{path_d(active)}" fill="none" stroke="{ACTIVE_COLOR}" stroke-width="{ACTIVE_WIDTH}" '
           'stroke-linecap="round" stroke-linejoin="round"/>',
           "<g fill=\"#fff\" stroke=\"#000\">" + "".join(
               f'<circle cx="{fmt(x)}" cy="{fmt(y)}" r="{r}" stroke-width="{stroke}"/>'
               for _, x, y, r, stroke in dots) + "</g>"]
    for text, (bx, by), spec, _ in labels:
        out.append(f'<text x="{fmt(bx)}" y="{fmt(by)}" font-size="{spec[2]}" font-weight="{spec[1]}">'
                   f"{escape(text)}</text>")
    out.append("</svg>")
    return "\n".join(out)


# --- Rendu PNG --------------------------------------------------------------------------------

def chrome() -> str:
    for candidate in (os.environ.get("CHROME"),
                      "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                      shutil.which("google-chrome"), shutil.which("chromium")):
        if candidate and Path(candidate).exists():
            return candidate
    sys.exit("Chrome introuvable : définir la variable CHROME")


def font_faces() -> str:
    faces = []
    for file, weight, _ in (LABEL_FONT, TERMINUS_FONT):
        data = base64.b64encode((FONTS / file).read_bytes()).decode()
        faces.append(f"@font-face{{font-family:Inter;font-weight:{weight};"
                     f"src:url(data:font/ttf;base64,{data}) format('truetype')}}")
    return "".join(faces)


CAPTURE_ATTEMPTS = 4


def render_png(svg: str, out: Path, browser: str, faces: str) -> None:
    """Capture du SVG par Chrome sans interface, fond transparent, puis niveaux de gris.

    Chrome peut capturer avant d'avoir peint toute la page : le 2026-12-19, un morceau du bas du
    plan de la ligne 4 manquait. On capture donc jusqu'à obtenir deux images identiques de suite.
    """
    html = (f"<!doctype html><html><head><meta charset='utf-8'><style>{faces}"
            "html,body{margin:0;background:transparent}svg{display:block}</style></head>"
            f"<body>{svg}</body></html>")
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "map.html"
        page.write_text(html, encoding="utf-8")
        shot = Path(tmp) / "shot.png"
        previous = None
        for _ in range(CAPTURE_ATTEMPTS):
            subprocess.run([browser, "--headless", "--disable-gpu", "--hide-scrollbars",
                            "--force-device-scale-factor=1", f"--window-size={WIDTH},{HEIGHT}",
                            "--default-background-color=00000000", "--virtual-time-budget=3000",
                            f"--screenshot={shot}", page.as_uri()],
                           check=True, capture_output=True)
            image = Image.open(shot).convert("LA")
            if previous is not None and image.tobytes() == previous.tobytes():
                image.save(out, optimize=True)
                return
            previous = image
    sys.exit(f"{out.name} : {CAPTURE_ATTEMPTS} captures de Chrome sans deux identiques de suite")


def main() -> None:
    args = sys.argv[1:]
    force = "--force" in args
    wanted = [a for a in args if a != "--force"] or LINES
    unknown = set(wanted) - set(LINES)
    if unknown:
        sys.exit(f"Lignes inconnues : {unknown}")
    lines = {l["id"]: l for l in json.loads((DOCS / "lines.json").read_text())["lines"]}
    tracks, points, seine = load_tracks(), load_station_points(), load_seine()

    # Emprise commune : les 16 tracés et toutes leurs stations, terminus compris.
    network = unary_union(list(tracks.values()) + list(points.values()))
    frame = Frame(network.bounds)
    minx, miny, maxx, maxy = network.bounds
    print(f"Emprise : {(maxx - minx) / 1000:.1f} × {(maxy - miny) / 1000:.1f} km, "
          f"{frame.scale * 1000:.1f} px/km, plan de {(maxx - minx) * frame.scale:.0f} × "
          f"{(maxy - miny) * frame.scale:.0f} px")

    out_dir = DOCS / "maps"
    out_dir.mkdir(parents=True, exist_ok=True)
    browser, faces = chrome(), font_faces()
    changed = 0
    for lid in wanted:
        svg = render_svg(lines[lid], tracks, points, seine, frame)
        png = out_dir / f"{lid}.png"
        svg_written = write_text(out_dir / f"{lid}.svg", svg)
        if svg_written or force or not png.exists():
            render_png(svg, png, browser, faces)
            changed += 1
            state = "SVG modifié, PNG recalculé" if svg_written else "PNG recalculé"
        else:
            state = "inchangé"
        print(f"  ligne {lid:>4} : SVG {len(svg) / 1000:5.1f} Ko, "
              f"PNG {png.stat().st_size / 1000:5.1f} Ko  {state}")
    print(f"Plans recalculés : {changed} sur {len(wanted)}")


if __name__ == "__main__":
    main()
