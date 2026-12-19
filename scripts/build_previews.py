"""Aperçus plein écran du plugin sur TRMNL X, une image par ligne, dans previews/.

Usage :
    .venv/bin/python scripts/build_previews.py           # les 16 lignes
    .venv/bin/python scripts/build_previews.py 7 14      # quelques lignes (par leur nom)

Pour chaque ligne :
1. `trmnlp build --width 1872 --height 1404` rend le vrai gabarit trmnl/src/full.liquid avec les
   classes d'écran du TRMNL X, à partir de docs/lines/N.json servi en local ;
2. Chrome sans interface capture la page à 1872 × 1404 px, les plans étant lus dans docs/maps/ ;
3. Pillow ramène l'image à 16 niveaux de gris, comme l'écran.

trmnlp sait faire l'étape 2 lui-même (`--png`), mais il pilote Firefox, absent ici :
Chrome est déjà utilisé pour les plans, on s'en sert aussi pour les aperçus.
"""

import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from PIL import Image

from common import LINES, PAGES_URL, ROOT
from build_maps import chrome

TRMNL = ROOT / "trmnl"
OUT = ROOT / "previews"
PORT = 8000
LOCAL = f"http://127.0.0.1:{PORT}"
WIDTH, HEIGHT = 1872, 1404          # TRMNL X en paysage : 1040 × 780 px CSS agrandis 1,8 fois
GRAYS = 16


def serve_docs() -> subprocess.Popen | None:
    """Sert docs/ en local, sauf si un serveur tourne déjà sur le port."""
    try:
        urllib.request.urlopen(f"{LOCAL}/lines.json", timeout=2)
        return None
    except OSError:
        pass
    server = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "-b", "127.0.0.1",
                               "-d", str(ROOT / "docs")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        try:
            urllib.request.urlopen(f"{LOCAL}/lines.json", timeout=1)
            return server
        except OSError:
            time.sleep(0.1)
    server.kill()
    sys.exit(f"Serveur local injoignable sur le port {PORT}")


def render_html(index: int) -> str:
    """HTML du gabarit pour la ligne d'indice donné, tel que TRMNL le rendrait sur un TRMNL X."""
    env = {**os.environ, "METRO_LINE": str(index)}
    result = subprocess.run(["trmnlp", "build", "--quiet", "--width", str(WIDTH), "--height", str(HEIGHT)],
                            cwd=TRMNL, env=env, capture_output=True, text=True)
    if result.returncode:
        sys.exit(f"trmnlp build a échoué :\n{result.stdout}{result.stderr}")
    html = (TRMNL / "_build" / "full.html").read_text(encoding="utf-8")
    # Les plans ne sont pas encore publiés au moment de l'aperçu : on les lit dans docs/.
    return html.replace(f"{PAGES_URL}/", f"{LOCAL}/")


def capture(html: str, png: Path) -> None:
    page = OUT / f".{png.stem}.html"
    page.write_text(html, encoding="utf-8")
    try:
        subprocess.run([chrome(), "--headless", "--disable-gpu", "--hide-scrollbars",
                        f"--window-size={WIDTH},{HEIGHT}", "--force-device-scale-factor=1",
                        "--virtual-time-budget=8000", f"--screenshot={png}", page.as_uri()],
                       check=True, capture_output=True)
    finally:
        page.unlink()
    step = 255 / (GRAYS - 1)
    image = Image.open(png).convert("L").point(lambda v: round(round(v / step) * step))
    image.save(png, optimize=True)


def contact_sheet(paths: list[Path], target: Path, columns: int = 4, thumb: int = 468) -> None:
    thumbs = [Image.open(p).resize((thumb, thumb * HEIGHT // WIDTH)) for p in paths]
    w, h = thumbs[0].size
    rows = -(-len(thumbs) // columns)
    sheet = Image.new("L", (columns * (w + 8) + 8, rows * (h + 8) + 8), 160)
    for i, t in enumerate(thumbs):
        sheet.paste(t, (8 + (i % columns) * (w + 8), 8 + (i // columns) * (h + 8)))
    sheet.save(target, optimize=True)


def main() -> None:
    wanted = sys.argv[1:] or LINES
    unknown = [l for l in wanted if l not in LINES]
    if unknown:
        sys.exit(f"Lignes inconnues : {unknown}")
    OUT.mkdir(exist_ok=True)
    server = serve_docs()
    try:
        done = []
        for line in wanted:
            index = LINES.index(line)
            png = OUT / f"{line}.png"
            capture(render_html(index), png)
            done.append(png)
            print(f"{index:2}  {line:>4}  {png.relative_to(ROOT)}  ({png.stat().st_size / 1024:.0f} Ko)")
        if len(done) == len(LINES):
            contact_sheet(done, OUT / "planche.png")
            print("Planche contact : previews/planche.png")
    finally:
        if server:
            server.terminate()


if __name__ == "__main__":
    main()
